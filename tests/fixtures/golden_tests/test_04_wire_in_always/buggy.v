module counter(
    input clk,
    input rst,
    output wire [7:0] count  // ERROR: Should be 'reg' not 'wire'
);
    always @(posedge clk) begin
        if (rst)
            count <= 8'b0;  // Can't assign to wire in always block!
        else
            count <= count + 1;
    end
endmodule
