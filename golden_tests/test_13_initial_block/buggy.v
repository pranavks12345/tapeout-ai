module counter_with_initial(
    input clk,
    output reg [7:0] count
);
    initial count = 0;             // ERROR: initial not synthesizable
    
    always @(posedge clk) begin
        count <= count + 1;
    end
endmodule
