module reset_domain(
    input clk,
    input async_rst,
    output reg [7:0] count
);
    always @(posedge clk or posedge async_rst) begin
        if (async_rst)  // Async reset needs synchronizer
            count <= 8'b0;
        else
            count <= count + 1;
    end
endmodule
